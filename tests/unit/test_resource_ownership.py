import unittest
from building_creator.blender.resource_ownership import ResourceOwner,scope,created,current_owns,owned_steps

class ID:
    def __init__(self,pointer,uid):self.pointer=pointer;self.session_uid=uid
    def as_pointer(self):return self.pointer

class NativeResourceOwnershipTests(unittest.TestCase):
    def test_nested_exact_receipts_exclude_foreign_ids_and_reused_addresses(self):
        outer,inner=ResourceOwner(),ResourceOwner();a=ID(10,1)
        with scope(outer),scope(inner):self.assertIs(a,created('meshes',a));self.assertTrue(current_owns('meshes',a))
        self.assertFalse(current_owns('meshes',a));self.assertTrue(outer.owns('meshes',a));self.assertTrue(inner.owns('meshes',a));self.assertFalse(inner.owns('meshes',ID(10,2)));self.assertFalse(inner.owns('materials',a));created('meshes',ID(20,3));self.assertFalse(outer.owns('meshes',ID(20,3)))

    def test_modal_yields_never_capture_unrelated_user_allocations(self):
        a,b=ID(10,1),ID(20,2);foreign=ID(30,3);outer=ResourceOwner()
        @owned_steps
        def transaction():
            created('meshes',a);yield 'one';self.assertFalse(current_owns('meshes',foreign));created('meshes',b);return 4
        steps=transaction()
        with scope(outer):self.assertEqual('one',next(steps))
        self.assertFalse(current_owns('meshes',a));created('meshes',foreign)
        with scope(outer):
            with self.assertRaises(StopIteration) as done:next(steps)
        self.assertEqual(4,done.exception.value);self.assertTrue(outer.owns('meshes',a));self.assertTrue(outer.owns('meshes',b));self.assertFalse(outer.owns('meshes',foreign))
